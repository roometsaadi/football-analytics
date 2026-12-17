from cam import *
R=pickle.load(open('pnl.pkl','rb'));x=pickle.load(open('all.pkl','rb'));P=x[5:].reshape(-1,4);C=x[:3];pts,box=pickle.load(open('pts.pkl','rb'))
def bk(M,u,z):  # z ülespoole meetrites; PnLCalibis on üles negatiivne
    A=M[:,:2];b=M[:,2]*(-z)+M[:,3];H=np.c_[A,b];q=np.linalg.solve(H,[u[0],u[1],1]);return q[:2]/q[2]
I=[i for i in range(0,192,6) if i in pts]
A=[];B=[];cp=[];cf=[]
for i in I:
    u=np.array([pts[i][0],box[i][1]]);a=back(C,P[i],u[None],1.45)[0][:2];b=bk(R[i],u,1.45);A.append(a);B.append([b[0],-b[1]])
    c=R[i,'cam'];cp.append(c['position_meters']);cf.append(c['x_focal_length'])
A=np.array(A);B=np.array(B);cp=np.array(cp);t=np.array(I)/30
print('kaamera asend mediaan',np.median(cp,axis=0).round(1),'std',cp.std(axis=0).round(1),'meie',C.round(1))
for i,a,b,c,f in zip(I,A,B,cp,cf): print(i,a.round(1),b.round(1),'vahe',np.linalg.norm(a-b).round(1),np.round(c,1),round(f),round(P[i,3]*1000))
m=(t>=.5-1e-6)&(t<=5.4+1e-6)
for n,X in(('meie',A),('PnL kaadrikaupa',B)):
    q=np.linspace(.5,5.4,50)
    for deg in(4,):
        c=[np.polyfit(t,X[:,d],deg) for d in(0,1)];Y=np.stack([np.polyval(k,q) for k in c],1);print(n,'polünoom',deg,'tee',np.linalg.norm(np.diff(Y,axis=0),axis=1).sum().round(1),'kesk',round(np.linalg.norm(np.diff(Y,axis=0),axis=1).sum()/4.9*3.6,1))
        r=X-np.stack([np.polyval(k,t) for k in c],1);print('  müra',r.std(axis=0).round(2))
