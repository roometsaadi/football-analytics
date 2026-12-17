from cam import *
F=sorted(glob.glob('f/*.png'));N=len(F);x=pickle.load(open('all.pkl','rb'));P=x[5:].reshape(-1,4);C=x[:3]
IM=[cv2.imread(f) for f in F]
def seg(i,X):
    u=proj(C,P[i],X[None])[0];s=P[i,3]*1000/np.linalg.norm(X-C) # px/m
    x0,x1,y0,y1=[int(v) for v in(u[0]-1.0*s,u[0]+1.0*s,u[1]-1.0*s,u[1]+1.0*s)]
    x0,y0=max(x0,0),max(y0,0);c=IM[i][y0:y1,x0:x1].astype(float)
    if c.size==0: return None
    b,g,r=c[...,0],c[...,1],c[...,2]
    m=((r>1.45*g+8)&(r>1.2*b)&(r>45)).astype(np.uint8)
    n,l,st,ce=cv2.connectedComponentsWithStats(cv2.dilate(m,np.ones((5,3))))
    if n<2: return None
    d=[np.hypot(*(ce[k]+[x0,y0]-u))-0.03*st[k,4] for k in range(1,n)];k=1+int(np.argmin(d))
    yy,xx=np.nonzero((l==k)&(m>0))
    return np.array([xx.mean()+x0,yy.mean()+y0]),(xx.min()+x0,yy.min()+y0,xx.max()+x0,yy.max()+y0),len(xx)
Z=1.0;pts={};box={}
X=back(C,P[20],np.array([[103.,415.]]),Z)[0];v=np.array([.27,-.08,0])
def run(r,X,v):
    X=X.copy();v=v.copy()
    for i in r:
        s=seg(i,X)
        if s and s[2]>25:
            Y=back(C,P[i],s[0][None],Z)[0];d=Y-X
            if np.linalg.norm(d[:2])<1.2: X=X+.7*d;pts[i]=s[0];box[i]=s[1]
        X=X+v
        g=[k for k in pts if abs(k-i)<=12]
        if len(g)>8:
            T=np.array([back(C,P[k],pts[k][None],Z)[0] for k in g]);v=np.r_[np.polyfit(g,T[:,:2],1)[0]*np.sign(r[1]-r[0]),0]
run(list(range(20,N)),X,v);run(list(range(20,-1,-1)),X,-v)
pickle.dump((pts,box),open('pts.pkl','wb'));print(len(pts),'of',N)
T=[]
for i in range(0,N,12):
    s=proj(C,P[i],back(C,P[i],pts[i][None],Z))[0] if i in pts else (0,0)
    im=IM[i].copy()
    if i in box: b=box[i];cv2.rectangle(im,b[:2],b[2:],(255,0,255),1);cv2.circle(im,tuple(int(a) for a in pts[i]),2,(0,255,255),-1)
    cxx,cyy=int(s[0]),int(s[1]);q=cv2.copyMakeBorder(im,80,80,80,80,0)[cyy+10:cyy+150,cxx+10:cxx+150];q=cv2.resize(q,(280,280));cv2.putText(q,str(i),(5,20),0,.6,(255,255,255),1);T.append(q)
while len(T)%6:T.append(np.zeros_like(T[0]))
cv2.imwrite('t.jpg',np.vstack([np.hstack(T[k:k+6]) for k in range(0,len(T),6)]))
