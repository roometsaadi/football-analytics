import cv2,numpy as np,glob
F=sorted(glob.glob('f/*.png'));N=len(F)
I=[cv2.imread(f,0) for f in F]
h,w=I[0].shape
def mask(i):
    m=np.full((h,w),255,np.uint8);m[0:75,0:300]=0;m[0:80,735:]=0
    b=cv2.cvtColor(cv2.imread(F[i]),cv2.COLOR_BGR2HSV)
    return m
s=cv2.SIFT_create(4000,contrastThreshold=0.01)
K=[s.detectAndCompute(I[i],mask(i)) for i in range(N)]
bf=cv2.BFMatcher()
def H(i,j):
    m=[a for a,b in bf.knnMatch(K[i][1],K[j][1],k=2) if a.distance<.75*b.distance]
    p=np.float32([K[i][0][a.queryIdx].pt for a in m]);q=np.float32([K[j][0][a.trainIdx].pt for a in m])
    M,inl=cv2.findHomography(p,q,cv2.USAC_MAGSAC,1.5,maxIters=10000)
    inl=inl.ravel()>0;e=np.linalg.norm(cv2.perspectiveTransform(p[inl][None],M)[0]-q[inl],axis=1)
    return M,inl.sum(),len(m),e.mean()
dup=[np.abs(I[i].astype(int)-I[i-1]).mean() for i in range(1,N)]
print('dups',sum(d<0.3 for d in dup),np.round(dup[:20],2))
R=N//2;G=[None]*N;G[R]=np.eye(3)
st=3
for d in(1,-1):
    i=R
    while 0<=i+d<N:
        j=i+d
        M,n,t,e=H(j,i);G[j]=G[i]@M;G[j]/=G[j][2,2]
        if j%15==0: print(j,n,t,round(float(e),2))
        i=j
np.save('G.npy',np.array(G))
# drift check: direct vs chained
for a,b in[(30,60),(60,90),(90,120),(120,150),(150,180)]:
    M,n,t,e=H(b,a);C=np.linalg.inv(G[a])@G[b];P=np.float32([[[200,300],[430,250],[700,400],[430,430]]])
    print(a,b,n,np.round(np.linalg.norm(cv2.perspectiveTransform(P,M)-cv2.perspectiveTransform(P,C),axis=2),1))
