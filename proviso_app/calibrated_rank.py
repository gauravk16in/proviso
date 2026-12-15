"""Label-free runtime features for calibrated standard-review-question retrieval."""
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import json
import numpy as np
from .context_rank import CHANNELS,REL_CHANNEL,hybrid,order,unit

def query_features(own,window,bge,bm,costs,edges,*,pool=None):
    n=len(own)
    own_z,win_z,bge_z,bm_z=map(unit,(own,window,bge,bm))
    scores=hybrid(own,bge,bm)
    pool=order(scores)[:20] if pool is None else pool
    fixed=[own_z,win_z,bge_z,bm_z, np.log1p(costs),np.arange(n)/max(n-1,1)]
    for s in [own,window,bge,bm]:
        ranks=np.empty(n);ranks[order(s)]=np.arange(n)
        fixed.append(1/(1+ranks))
    # The strong non-graph control sees neighboring text scores on either side.
    for shift in [-2,-1,1,2]:
        for base in [own_z,win_z]:
            neighbors=np.zeros(n)
            valid=np.flatnonzero((np.arange(n)+shift>=0)&(np.arange(n)+shift<n))
            neighbors[valid]=base[valid+shift]
            fixed.append(neighbors)
    basic=np.column_stack(fixed)[pool]
    groups=defaultdict(set)
    for a,r,b in edges:
        kind=REL_CHANNEL.get(r,'enumeration')
        groups[a,kind].add(b)
    structural=[]
    for i in pool:
        row=[]
        for channel in (*CHANNELS[2:],'enumeration'):
            ids=sorted(groups.get((i,channel),()))
            if ids:
                row.extend([np.log1p(len(ids)),np.max(own_z[ids]),np.max(win_z[ids]),np.mean(win_z[ids])])
            else:row.extend([0.,0.,0.,0.])
        structural.append(row)
    return pool,basic,np.column_stack((basic,structural))

@lru_cache(maxsize=4)
def load_trees(name):
    return json.loads((Path(__file__).resolve().parent.parent/'study2'/('trees_'+name+'.json')).read_text())

def tree_scores(features,model):
    x=np.asarray(features)
    scores=np.full(len(x),model['bias'],dtype=np.float64)
    for tree in model['trees']:
        for i,row in enumerate(x):
            j=0
            while not tree[j][0]:
                _,k,cut,left,right=tree[j]
                j=left if row[k]<=cut else right
            scores[i]+=tree[j][1]
    return scores

def generic_features(bge,bm,costs,edges):
    """Query-agnostic calibration: only search scores, costs, positions and graph context."""
    dense=unit(bge);lex=unit(bm)
    pool=order(.75*dense+.25*lex)[:20]
    # Reuse precisely the same local and graph statistics; remove duplicate columns.
    _,basic,structure=query_features(bge,bm,bge,bm,costs,edges,pool=pool)
    basic=np.column_stack([np.asarray(bge)[pool],np.log1p(np.asarray(bm)[pool]),basic[:,[0,1,4,5,6,7,*range(10,18)]]])
    return pool,basic,np.column_stack([basic,structure[:,18:]])

def generic_rank(bge,bm,costs,edges,kind):
    pool,basic,struct=generic_features(bge,bm,costs,edges)
    scores=tree_scores(basic if kind=='plain' else struct,load_trees('generic_'+kind))
    from .context_rank import select
    return select([pool[i] for i in order(scores)],costs)
