from cam import *
F=sorted(glob.glob('f/*.png'));N=len(F);I=[cv2.imread(f,0) for f in F]
m=np.full(I[0].shape,255,np.uint8);m[0:50,0:300]=0;m[0:80,735:]=0
s=cv2.SIFT_create(2500,contrastThreshold=0.01);D=[s.detectAndCompute(i,m) for i in I];bf=cv2.BFMatcher();rng=np.random.default_rng(0)
pairs=[]
for g in(1,4,14,30):
    for i in range(0,N-g):
        if g>4 and i%3: continue
        j=i+g;mm=[a for a,b in bf.knnMatch(D[i][1],D[j][1],k=2) if a.distance<.7*b.distance]
        if len(mm)<30: continue
        p=np.float32([D[i][0][a.queryIdx].pt for a in mm]);q=np.float32([D[j][0][a.trainIdx].pt for a in mm])
        M,inl=cv2.findHomography(p,q,cv2.USAC_MAGSAC,2.,maxIters=5000);k=np.flatnonzero(inl.ravel())
        # hajuta punktid üle pildi
        cell=(p[k,0]//107).astype(int)*10+(p[k,1]//80).astype(int);sel=[]
        for c in np.unique(cell): sel+=list(rng.permutation(k[cell==c])[:2])
        if len(sel)>15: pairs.append((i,j,p[sel],q[sel]))
a=np.concatenate([np.full(len(p),i) for i,j,p,q in pairs]);b=np.concatenate([np.full(len(p),j) for i,j,p,q in pairs])
Pp=np.concatenate([p for *_,p,q in pairs]);Q=np.concatenate([q for *_,q in pairs]);print(len(pairs),len(Pp))
x=pickle.load(open('key.pkl','rb'));kp=x[5:].reshape(-1,4)
P0=np.stack([np.interp(range(N),kf,kp[:,c]) for c in range(4)],1);x0=np.r_[x[:5],P0.ravel()]
def rots(P): return np.stack([rot(p[:3]) for p in P])
def fun(x):
    P=x[5:].reshape(-1,4);R=rots(P);f=P[:,3]*1000
    d=np.stack([(Pp[:,0]-cx)/f[a],(Pp[:,1]-cy)/f[a],np.ones(len(a))],1)
    w=np.einsum('nji,nj->ni',R[a],d);c=np.einsum('nij,nj->ni',R[b],w)
    r=np.stack([cx+f[b]*c[:,0]/c[:,2],cy+f[b]*c[:,1]/c[:,2]],1)-Q
    return np.r_[(r*.5).ravel(),keyres(x[:3],x[3],x[4],P)*3]
nk=len(fun(x0))-2*len(a);S=lil_matrix((2*len(a)+nk,len(x0)),dtype=int)
for o in(0,1):
    r=np.arange(len(a))*2+o
    for c in range(4): S[r,5+4*a+c]=1;S[r,5+4*b+c]=1
S[2*len(a):,:5]=1
for k in kf: S[2*len(a):,5+4*k:9+4*k]=1
o=least_squares(fun,x0,jac_sparsity=S,loss='soft_l1',x_scale='jac',max_nfev=60)
r=fun(o.x);e=r[:2*len(a)].reshape(-1,2)*2;kr=r[2*len(a):]/3
print('reg median px',np.median(np.linalg.norm(e,axis=1)),'key rms',np.sqrt(np.mean(kr**2)),o.x[:5],o.nfev,o.cost);pickle.dump(o.x,open('all.pkl','wb'))
P=o.x[5:].reshape(-1,4);C=o.x[:3];L,W=o.x[3:5]
for i in(5,35,65,95,125,150):
    im=cv2.resize(cv2.imread(F[i]),None,fx=2,fy=2)
    def line(X):
        X=np.array([[*t,0.] for t in X]);Z=((X-C)@rot(P[i,:3]).T)[:,2];u=proj(C,P[i],X)*2
        for k in range(len(u)-1):
            if Z[k]>1 and Z[k+1]>1 and abs(u[k:k+2]).max()<9000: cv2.line(im,tuple(int(v) for v in u[k]),tuple(int(v) for v in u[k+1]),(255,0,255),1,cv2.LINE_AA)
    seg=lambda p,q:line(np.linspace(p,q,60))
    l=L/2;w=W/2
    seg((0,-w),(0,w));seg((-l,w),(l,w));seg((-l,-w),(l,-w));seg((l,-w),(l,w));seg((l-16.5,-20.16),(l-16.5,20.16));seg((l-16.5,20.16),(l,20.16));seg((l-16.5,-20.16),(l,-20.16));seg((l-5.5,-9.16),(l-5.5,9.16))
    t=np.linspace(0,2*np.pi,120);line(np.c_[9.15*np.cos(t),9.15*np.sin(t)])
    t=np.linspace(np.pi-.925,np.pi+.925,50);line(np.c_[l-11+9.15*np.cos(t),9.15*np.sin(t)])
    cv2.imwrite(f'o_{i}.jpg',im)
