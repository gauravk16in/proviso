"""Evaluate fixed selections on gold only after all rankings for a question."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from experiments.legal_edges_v2 import extract_edges
from proviso_app.server import Document
from proviso_app.semantic import build_graph
from proviso_app.study_rank import METHODS, rank, span_links


def main():
    p=argparse.ArgumentParser()
    p.add_argument('split',choices=['train','dev'])
    p.add_argument('--data',required=True,type=Path)
    p.add_argument('--run',required=True)
    p.add_argument('--methods',nargs='+',choices=METHODS,default=list(METHODS))
    args=p.parse_args()
    raw=(args.data/(args.split+'.json')).read_bytes()
    corpus=json.loads(raw)
    with gzip.open(Path('study')/(args.split+'-scores.json.gz'),'rt') as f: cache=json.load(f)
    assert cache['sha256']==hashlib.sha256(raw).hexdigest() and cache['split']==args.split
    docs={d['id']:d for d in corpus['documents']}
    assert list(corpus['labels'])==cache['labels']
    rows=[]
    for rec in cache['records']:
        d=docs[rec['id']]
        doc=Document('study:'+str(d['id']),d['file_name'],d['text'],tuple(map(tuple,d['spans'])),args.split)
        nodes,edges=build_graph(doc)
        links=span_links(nodes,edges)
        frozen=defaultdict(set)
        for a,rel,b in extract_edges(doc.spans): frozen[a].add((rel,b))
        for key,scores in zip(cache['labels'],rec['scores'],strict=True):
            predicted={}
            timing={}
            for method in args.methods:
                start=perf_counter_ns()
                predicted[method]=rank(scores,rec['costs'],frozen if method=='frozen' else links,method)
                timing[method]=(perf_counter_ns()-start)/1e6
            gold=d['annotation_sets'][0]['annotations'][key]['spans']
            rows.append(dict(doc=d['id'],hypothesis=key,gold=gold,selected=predicted,ms=timing))
    relevant=[r for r in rows if r['gold']]
    def recall(r,m):
        return len(set(r['gold']) & set(r['selected'][m]))/len(set(r['gold']))
    summary={}
    for m in args.methods:
        bydoc=defaultdict(list)
        for r in relevant:
            bydoc[r['doc']].append(recall(r,m)-recall(r,'vector'))
        # Paired cluster bootstrap; sampling documents preserves question dependence.
        pairs=np.array([(sum(v),len(v)) for v in bydoc.values()])
        boot=pairs[np.random.default_rng(42).integers(len(pairs),size=(5000,len(pairs)))].sum(axis=1)
        delta=[recall(r,m)-recall(r,'vector') for r in relevant]
        summary[m]=dict(recall=np.mean([recall(r,m) for r in relevant]),all_gold=np.mean([recall(r,m)==1 for r in relevant]),
            multi=np.mean([recall(r,m) for r in relevant if len(r['gold'])>1]),mean_ms=np.mean([r['ms'][m] for r in rows]),
            changed=sum(set(r['selected'][m])!=set(r['selected']['vector']) for r in rows),
            improved=sum(x>0 for x in delta),worsened=sum(x<0 for x in delta),ci95=np.quantile(boot[:,0]/boot[:,1],[.025,.975]).tolist())
    result=dict(split=args.split,questions=len(rows),evidence_questions=len(relevant),multi_questions=sum(len(r['gold'])>1 for r in relevant),summary=summary)
    out=Path('study')/args.run
    out.with_suffix('.json').write_text(json.dumps(result,indent=2))
    with gzip.open(out.with_suffix('.rows.gz'),'wt') as f: json.dump(rows,f)
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
