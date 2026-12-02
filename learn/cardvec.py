import json,numpy as np,re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
def build(dim=48):
    import os,glob,sqlite3
    P='/tmp/vm/texts.json'
    if os.path.exists(P): T=json.load(open(P))
    else:
        T={}
        root=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','vendor','cdb')
        for f in glob.glob(os.path.join(root,'*.cdb')):
            try:
                for i,n,d in sqlite3.connect(f).execute('select id,name,desc from texts'): T.setdefault(str(i),(n,d))
            except Exception: pass
    codes=list(T.keys()); docs=[re.sub(r'[^a-z ]',' ',(T[c][1] or '').lower()) for c in codes]
    v=TfidfVectorizer(ngram_range=(1,2),min_df=3,max_features=40000,sublinear_tf=True).fit_transform(docs)
    Z=TruncatedSVD(dim,random_state=0).fit_transform(v)
    Z/= (np.linalg.norm(Z,axis=1,keepdims=True)+1e-9)
    return {int(c):Z[i] for i,c in enumerate(codes)}
