import json,numpy as np,re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
def build(dim=48):
    T=json.load(open('/tmp/vm/texts.json'))
    codes=list(T.keys()); docs=[re.sub(r'[^a-z ]',' ',(T[c][1] or '').lower()) for c in codes]
    v=TfidfVectorizer(ngram_range=(1,2),min_df=3,max_features=40000,sublinear_tf=True).fit_transform(docs)
    Z=TruncatedSVD(dim,random_state=0).fit_transform(v)
    Z/= (np.linalg.norm(Z,axis=1,keepdims=True)+1e-9)
    return {int(c):Z[i] for i,c in enumerate(codes)}
