"""ETF holdings network (asset projection G) + k-means clustering of ETFs.
Run: python src/analysis.py  -> rebuilds docs/index.html from data/clean_tech_etf_holdings.csv"""
import json, numpy as np, pandas as pd
from itertools import combinations
from clean import load, ROOT

raw, df = load()

# ---------------- bipartite incidence  B[etf, asset] ----------------
etfs   = sorted(df.etf.unique());  assets = sorted(df.asset.unique())
ei = {e:i for i,e in enumerate(etfs)}; ai = {a:j for j,a in enumerate(assets)}
B = np.zeros((len(etfs),len(assets)))           # binary membership
W = np.zeros_like(B)                             # portfolio weight %
for r in df.itertuples():
    B[ei[r.etf],ai[r.asset]] = 1; W[ei[r.etf],ai[r.asset]] = r.portfolio_weight_pct

# ---------------- Graph G: asset projection ----------------
# node size  = # ETFs holding the asset      = column sums of B
# edge (a,b) = # ETFs holding both a and b   = (B^T B)[a,b]
held_by = B.sum(0)
TOP = 40
top = np.argsort(-held_by)[:TOP]
C = B[:,top].T @ B[:,top]                        # co-holding matrix (TOP x TOP)
label = df.drop_duplicates('asset').set_index('asset').label
nodes = [{'id':int(k),'label':label[assets[j]],'name':assets[j].title(),'etfs':int(held_by[j]),
          'avgw':float(W[B[:,j]>0,j].mean())} for k,j in enumerate(top)]
links = [{'s':a,'t':b,'w':int(C[a,b])} for a,b in combinations(range(TOP),2) if C[a,b]>0]

# hand-assigned industry group for node colour (top-40 only; not in source data)
GROUP = {**{t:'Semiconductors' for t in 'NVDA AVGO MU AMD MPWR TSM QCOM INTC ADI TXN MRVL ON MCHP'.split()},
         **{t:'Chip equipment' for t in 'LRCX KLAC AMAT TER'.split()},
         **{t:'Software' for t in 'MSFT ORCL DDOG PLTR INTU NOW PANW SNPS CRWD CDNS APP SNOW CRM'.split()},
         **{t:'Internet platforms' for t in 'GOOGL META AMZN'.split()},
         **{t:'Hardware & networking' for t in 'AAPL ANET COHR CSCO APH WDC IBM'.split()}}
for n in nodes: n['group'] = GROUP.get(n['label'],'Other')

# ---------------- k-means (implemented from scratch) ----------------
def kmeans(X, k, n_init=20, iters=300, seed=0):
    rng = np.random.default_rng(seed); best=None
    for _ in range(n_init):
        # k-means++ seeding: pick next centre with prob ∝ squared distance to nearest centre
        c = [X[rng.integers(len(X))]]
        for _ in range(k-1):
            d2 = np.min(((X[:,None]-np.array(c)[None])**2).sum(-1),1)
            c.append(X[rng.choice(len(X),p=d2/d2.sum())])
        c = np.array(c)
        for _ in range(iters):
            lab = ((X[:,None]-c[None])**2).sum(-1).argmin(1)          # assignment step
            new = np.array([X[lab==j].mean(0) if (lab==j).any() else c[j] for j in range(k)])  # update step
            if np.allclose(new,c): break
            c = new
        sse = ((X-c[lab])**2).sum()
        if best is None or sse<best[2]: best=(lab,c,sse)
    return best

def silhouette(X, lab):
    D = np.sqrt(((X[:,None]-X[None])**2).sum(-1)); s=[]
    for i in range(len(X)):
        same = lab==lab[i]; same[i]=False
        if not same.any(): s.append(0); continue
        a = D[i,same].mean(); b = min(D[i,lab==j].mean() for j in set(lab) if j!=lab[i]); s.append((b-a)/max(a,b))
    return float(np.mean(s))

keep = B.sum(1) >= 10                             # drop funds with <10 equity lines (inverse, bond, cash-only)
cols = B[keep].sum(0) >= 2                        # assets held by >=2 kept funds
X = W[keep][:,cols]; X = X/np.linalg.norm(X,axis=1,keepdims=True)   # unit rows -> Euclidean ~ cosine
kept = [etfs[i] for i in np.where(keep)[0]]

# PCA: project unit-normalized weight vectors onto top-10 principal components.
# k-means runs in this 10-D space (denoises ~1000 sparse dims); PC1/PC2 are used for the plot.
mu = X.mean(0); U,S,Vt = np.linalg.svd(X-mu, full_matrices=False)
D = 10; Z = (X-mu)@Vt[:D].T
var = (S**2/(S**2).sum())[:2]
names = df.drop_duplicates('etf').set_index('etf').etf_name
casset = np.array(assets)[cols]

scan=[]; runs={}
for k in range(2,9):
    lab,c,sse = kmeans(Z,k)
    scan.append({'k':k,'sse':float(sse),'sil':silhouette(Z,lab)})
    cl=[]
    for j in range(k):
        prof = X[lab==j].mean(0); topa = np.argsort(-prof)[:5]
        cl.append({'id':j,'size':int((lab==j).sum()),'x':float(c[j,0]),'y':float(c[j,1]),
                   'top':[label[casset[t]] for t in topa]})
    runs[k]={'labels':lab.tolist(),'clusters':cl}
K = 4   # default view: interpretable split (mega-cap tech / growth & thematic / semis / biotech)

try:  # sanity check against scikit-learn
    from sklearn.cluster import KMeans
    from sklearn.metrics import adjusted_rand_score
    sk = KMeans(K,n_init=20,random_state=0).fit_predict(Z)
    print('ARI vs sklearn:', adjusted_rand_score(sk, runs[K]['labels']))
except ImportError: pass

points=[{'etf':names[e],'n':int(B[ei[e]].sum()),'x':float(z[0]),'y':float(z[1])} for e,z in zip(kept,Z)]
def load_names(v): o=np.argsort(v); return [label[casset[i]] for i in o[-3:][::-1]],[label[casset[i]] for i in o[:3]]
axes=[{'var':float(var[i]),'pos':load_names(Vt[i])[0],'neg':load_names(Vt[i])[1]} for i in range(2)]

data = {'nodes':nodes,'links':links,'points':points,'runs':runs,'scan':scan,'K':K,'axes':axes,
        'stats':{'rows_raw':len(raw),'rows_clean':len(df),'funds':len(etfs),'assets':len(assets),'kfunds':int(keep.sum()),'kdims':int(cols.sum())}}
html = (ROOT/'src'/'template.html').read_text().replace('__DATA__', json.dumps(data))
(ROOT/'docs'/'index.html').write_text(html)
print(f"Built docs/index.html  ({len(etfs)} funds, {len(assets)} stocks, default k={K})")
