from cam import *
x=pickle.load(open('hyb.pkl','rb'));P=x[5:].reshape(-1,4);C=x[:3];pts,box=pickle.load(open('pts.pkl','rb'))
k=np.array(sorted(pts));t=k/30
def pos(mode):
    if mode=='kese': f=lambda i:(pts[i],1.0 if i<100 else 1.2)
    if mode=='kese, kõrgus fikseeritud 1,0': f=lambda i:(pts[i],1.0)
    if mode=='õlajoon': f=lambda i:(np.array([pts[i][0],box[i][1]]),1.45)
    return np.array([back(C,P[i],f(i)[0][None],f(i)[1])[0][:2] for i in k])
def smooth(X,w):
    # kohalik ruutfunktsioon aknas w sekundit
    S=[];V=[]
    for a in t:
        m=np.abs(t-a)<=w/2+1e-6;r=np.ones(m.sum(),bool)
        c=[np.polyfit(t[m]-a,X[m,d],min(2,m.sum()-1)) for d in(0,1)]
        S.append([c[0][-1],c[1][-1]]);V.append([c[0][-2],c[1][-2]])
    return np.array(S),np.array(V)
a,b=0.5,5.4  # SkillCorneri lõik klipi ajas (3930.8–3935.7)
out={};res={}
for mode in('kese','kese, kõrgus fikseeritud 1,0','õlajoon'):
    X=pos(mode);S,V=smooth(X,1.0);ip=lambda q:np.array([np.interp(q,t,S[:,0]),np.interp(q,t,S[:,1])])
    q=np.arange(a,b+1e-6,.1);Q=ip(q).T;L=np.linalg.norm(np.diff(Q,axis=0),axis=1).sum();D=np.linalg.norm(Q[-1]-Q[0])
    pk=lambda w:max((np.linalg.norm(ip(s+w)-ip(s))/w*3.6,s+w/2) for s in np.arange(t[0],t[-1]-w,.033))
    print(mode,'| algus',Q[0].round(1),'lõpp',Q[-1].round(1),'| tee',round(L,1),'otse',round(D,1),'| kesk km/h',round(L/(b-a)*3.6,1),'| tipp 0,5s/1s',[tuple(np.round(pk(w),1)) for w in(.5,1.)],'| müra m',np.std(X-S,axis=0).round(2))
    res[mode]={'kesk_kmh':round(L/(b-a)*3.6,2),'tee_m':round(L,2),'tipp_05s_kmh':round(float(pk(.5)[0]),2)}
    out[mode]=(t,S,np.linalg.norm(V,axis=1)*3.6,X)
    for w in(.6,1.4):
        S2,_=smooth(X,w);g=lambda q:np.c_[np.interp(q,t,S2[:,0]),np.interp(q,t,S2[:,1])]
        r=[np.linalg.norm(g([s+.5])-g([s]))*7.2 for s in np.arange(t[0],t[-1]-.5,.033)];print('   silumine',w,'tipp 0,5 s',round(max(r),1))
print('SC algus -11.06 -15.63 lõpp 27.52 -28.54 tee 40.1 kesk 29.78, PSV99 30.88, peak 32.66')
v=out['õlajoon'];print('kiirus iga 0,5s',[(round(s,1),round(float(np.interp(s,t,v[2])),1)) for s in np.arange(.5,6.1,.5)])
print('kese',[(round(s,1),round(float(np.interp(s,t,out['kese'][2])),1)) for s in np.arange(.5,6.1,.5)])
pickle.dump(out,open('spd_h.pkl','wb'));print('kaadreid lõigus',((t>=a)&(t<=b)).sum(),'/',int((b-a)*30)+1,'väljak',x[3:5])
import json;json.dump(res,open('spd_h.json','w'),ensure_ascii=False,indent=1)
