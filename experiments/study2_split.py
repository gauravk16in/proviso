"""Freeze train-only groups before using any annotation in this study."""
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.sparse.csgraph import connected_components
from sklearn.feature_extraction.text import TfidfVectorizer

docs=json.loads(Path('data/contract-nli/train.json').read_bytes())['documents']
with gzip.open('study2/prior80.json.gz','rt') as f:
    prior=set(json.load(f))
texts=[d['text'].lower() for d in docs]
matrix=TfidfVectorizer(ngram_range=(3,3),min_df=2,dtype=np.float32).fit_transform(texts)
similarities=matrix@matrix.T
similarities.data[similarities.data<.85]=0
similarities.eliminate_zeros()
_,labels=connected_components(similarities,directed=False)
groups=defaultdict(list)
for d,g in zip(docs,labels): groups[int(g)].append(d['id'])
split={'fit':[],'discovery':[],'holdout':[]}
for values in groups.values():
    n=int(hashlib.sha256(('study2:'+str(min(values))).encode()).hexdigest(),16)%100
    part='fit' if prior.intersection(values) or n<47 else 'discovery' if n<71 else 'holdout'
    split[part].extend(values)
assert not prior.intersection(split['holdout']+split['discovery'])
split['groups']={str(v):g for g,vs in groups.items() for v in vs}
Path('study2/split.json').write_text(json.dumps(split,sort_keys=True))
print({k:len(v) for k,v in split.items()},'unique groups',len(groups))
